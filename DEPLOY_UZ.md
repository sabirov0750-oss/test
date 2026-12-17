# Bot-Hosting.net serverida ishga tushirish

Ushbu loyiha Python 3 + aiogram + PostgreSQL asosida ishlaydi. Bot-Hosting'da uni **Application** deployment sifatida yarating.

## 1. GitHub orqali loyihani ulash

1. Bot-Hosting boshqaruv paneliga kiring: https://bot-hosting.net/dash
2. **New deployment** → **Application** ni tanlang.
3. Source sifatida **GitHub** ni tanlang.
4. Repository: `sabirov0750-oss/test`
5. Branch: `kinobot-final-fixes` ni tanlang. Hozircha `main` branchga tuzatishlar qo‘shilmagan.
6. Import tugagach, fayllar root papkada ekanini tekshiring.

## 2. Startup sozlamalari

**Startup** bo‘limida quyidagilarni belgilang:

- Runtime: **Python**
- Version: **3.12** (yoki 3.11)
- Entry file: **bot.py**
- Start command: **Default**

Loyihaning root papkasida `requirements.txt` mavjud. Bot-Hosting Python runtime'i start vaqtida shu fayldagi kutubxonalarni o‘rnatadi. Qo‘lda alohida `pip install` qilish shart emas.

## 3. PostgreSQL bazasini yaratish

Bu loyiha SQLite ishlatmaydi; PostgreSQL talab qilinadi.

1. Bot-Hosting'da alohida **Database** deployment yarating.
2. Database engine sifatida **PostgreSQL** ni tanlang.
3. Database ishga tushgach, uning panelidan ulanish ma’lumotlarini oling.
4. Bot deployment → **Environment** bo‘limida `DATABASE_URL` nomli secret variable yarating.
5. Qiymati PostgreSQL ulanish manzili bo‘lishi kerak, odatda quyidagi ko‘rinishda:

```
postgresql://USER:PASSWORD@HOST:PORT/DATABASE
```

HOST, PORT, USER, PASSWORD va DATABASE qiymatlarini Bot-Hosting bergan haqiqiy ma’lumotlar bilan to‘ldiring. Ularni GitHub'ga yoki chatga yubormang.

## 4. Environment variables

Bot deployment → **Environment** bo‘limida quyidagi o‘zgaruvchilarni kiriting:

| Key | Qiymat |
|---|---|
| `BOT_TOKEN` | BotFather bergan bot tokeni |
| `OWNER_ID` | Telegram raqamli user ID'ingiz |
| `DATABASE_URL` | PostgreSQL ulanish manzili |
| `TIMEZONE` | `Asia/Tashkent` |
| `LOG_LEVEL` | `INFO` |

`BOT_TOKEN` va `DATABASE_URL` uchun **Secret** belgisini yoqing. `.env` faylini serverga yuklash shart emas.

## 5. Botni ishga tushirish

1. Startup sozlamalarini saqlang.
2. Deployment sahifasida **Start** tugmasini bosing.
3. **Console** bo‘limida kutubxonalar o‘rnatilishi va `python bot.py` ishga tushishini kuzating.
4. Konsolda xato bo‘lmasa, Telegram'da botga `/start` yuboring.
5. `/admin` orqali admin panelga kiring.

## 6. Telegram sozlamalari

- Majburiy kanal yoki guruhga botni administrator qilib qo‘shing.
- Kino manba kanalidan post nusxalash uchun botni manba kanalga qo‘shing va kino postini botga yuboring.
- Avval bitta test kino qo‘shib, kod orqali topish va ko‘rishni tekshiring.

## Muhim eslatmalar

- Bot polling rejimida ishlaydi; alohida web port ochish shart emas.
- Bot-Hosting Free tarifida deploymentni har 4 kunda Renew qilish talab qilinadi.
- PostgreSQL alohida Database deployment bo‘lib ishlaydi. Database va bot deployment bir-biridan mustaqil.
- Haqiqiy Telegram tokeni va PostgreSQL bilan jonli sinov bajarilmaguncha botni 100% tayyor deb bo‘lmaydi.
- WebApp katalogi, Web Panel, til/sifat variantlari va to‘liq referal mukofot mexanizmi hali yakunlanmagan.
